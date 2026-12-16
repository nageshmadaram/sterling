import React from 'react';
import {describe,it,expect} from 'vitest';
import {render,screen} from '@testing-library/react';
import {SterlingInformationPage} from '../SterlingInformationPage';

describe('Sterling information pages',()=>{
  it('uses the shell-owned header when embedded in the New interface',()=>{
    const {container}=render(<SterlingInformationPage page="help" embedded/>);
    expect(container.querySelector('.sx-info-header')).toBeNull();
    expect(screen.getByRole('heading',{name:'Find your way back in.'})).toBeInTheDocument();
  });

  it('keeps route breadcrumbs inside an embedded Classic interface',()=>{
    render(<SterlingInformationPage page="help" embedded showBreadcrumb/>);
    expect(screen.getByText('Help')).toBeInTheDocument();
  });
});
